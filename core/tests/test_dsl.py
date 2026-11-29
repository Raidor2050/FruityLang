"""The DSL: parse, check, fmt and bind (docs/dsl.md)."""

from __future__ import annotations

from pathlib import Path

import pytest

from fruitylang.dsl import ast
from fruitylang.dsl.bind import BindError, ChannelInfo, Snapshot, bind, is_generic
from fruitylang.dsl.check import check, pitch_number
from fruitylang.dsl.compiler import check_text, compile_text
from fruitylang.dsl.fmt import fmt
from fruitylang.dsl.parser import DslError, parse

EXAMPLE = Path(__file__).parents[2] / "examples" / "trap-starter.fruity"


def snap(*names: str, mixer: int = 127, ppq: int = 96) -> Snapshot:
    return Snapshot(
        state={"ppq": ppq, "counts": {"mixer": mixer}},
        channels=[ChannelInfo(index=i, name=n) for i, n in enumerate(names)],
    )


def errors(src: str) -> list[str]:
    return [e.message for e in check_text(src).errors]


# ── parse ─────────────────────────────────────────────────────────────────


def test_parses_the_example() -> None:
    script = parse(EXAMPLE.read_text(encoding="utf-8"))
    kinds = [type(s).__name__ for s in script.statements]
    assert kinds == [
        "Session", "Tempo", "Key", "Swing", "Track", "Track", "Track", "Track",
        "Part", "Part", "Part", "Part", "Sections", "Mix",
    ]  # fmt: skip
    key = script.statements[2]
    assert key == ast.Key("F#", "minor", key.span)  # type: ignore[union-attr]
    drums = script.statements[4]
    assert isinstance(drums, ast.Track) and drums.route == (1, 6) and drums.color == "tangerine"
    chords = script.statements[9]
    assert isinstance(chords, ast.Part)
    assert chords.clauses[0] == ast.Clause(
        "prog", ("i", "VI", "III", "VII"), chords.clauses[0].span
    )


def test_keywords_are_case_insensitive_and_last_newline_optional() -> None:
    script = parse('SESSION "x"\nTempo 90\nKEY d Dorian\ntrack Bass COLOR #C86BFA -> Mixer 2')
    assert [type(s).__name__ for s in script.statements] == ["Session", "Tempo", "Key", "Track"]
    track = script.statements[3]
    assert isinstance(track, ast.Track) and track.color == "#C86BFA" and track.route == (2, 2)


def test_comments_and_blank_lines() -> None:
    script = parse("// header\n\ntempo 120  // fast\n\n// end\n")
    assert script.statements == (ast.Tempo(120, script.statements[0].span),)  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("src", "where", "hint"),
    [
        ("chords prog i voiceing open\n", (1, 15), "Did you mean `voicing`?"),
        ("track drums colr lime\n", (1, 13), "Did you mean `color`?"),
        ("tmpo 120\n", (1, 6), None),
        ("key H minor\n", (1, 5), "Expected a note like F#."),
        ("tempo\n", (1, 6), "Expected a number."),
        ("sections intro 8 | verse\n", (1, 25), "Expected a whole number."),
    ],
)
def test_parse_errors_point_and_suggest(src: str, where: tuple[int, int], hint: str | None) -> None:
    with pytest.raises(DslError) as info:
        parse(src, "song.fruity")
    e = info.value
    assert (e.line, e.column) == where
    if hint:
        assert e.hint == hint
    rendered = e.render()
    assert rendered.startswith(f"song.fruity:{where[0]}:{where[1]}:")
    assert "^" in rendered


def test_error_as_dict() -> None:
    with pytest.raises(DslError) as info:
        parse("tempo x\n")
    d = info.value.as_dict()
    assert d["line"] == 1 and d["rendered"].count("\n") >= 2


# ── check ─────────────────────────────────────────────────────────────────


def test_example_checks_clean_with_m3_warnings() -> None:
    result = check_text(EXAMPLE.read_text(encoding="utf-8"))
    assert result.ok
    assert len(result.warnings) == 2 and all("M3" in w.message for w in result.warnings)
    song = result.song
    assert song.tempo == 140 and song.key == ("F#", "minor") and song.swing == 54
    assert [t.name for t in song.tracks] == ["drums", "808", "chords", "lead"]
    assert song.tracks[0].inserts == (1, 2, 3, 4, 5, 6) and song.tracks[0].color == 0xFF9F43
    assert song.sections[0] == ("intro", 8)
    assert [(m.track, m.kind, m.value) for m in song.mix] == [
        ("drums", "gain", -3.0),
        ("chords", "width", 0.5),
        ("808", "width", -1.0),
    ]


@pytest.mark.parametrize(
    ("src", "message"),
    [
        ("tempo 600\n", "outside FL's 10-522 BPM"),
        ("tempo 90\ntempo 100\n", "`tempo` is set twice"),
        ("swing 20%\n", "outside 50-75%"),
        ("track mix\n", "is a keyword"),
        ("track a\ntrack A\n", "declared twice"),
        ("track a color tangerin\n", "unknown colour `tangerin`"),
        ("track a -> mixer 5..2\n", "runs backwards"),
        ("track a -> mixer 0\n", "mixer inserts are 1-125"),
        ("track a -> mixer 1..3\ntrack b -> mixer 3\n", "already used by `a`"),
        ("keys prog i\n", "no track named `keys`"),
        ("track a\na rhythm swung\n", "unknown rhythm `swung`"),
        ("track a\na voicing opne\n", "unknown voicing `opne`"),
        ("track a\na octave 9\n", "octave must be 0-8"),
        ("track a\na bars 99\n", "bars must be 1-64"),
        ("track a\na follow a\n", "can't follow itself"),
        ("track a\na range C6..C5\n", "is empty"),
        ("track a\na bars 2 bars 4\n", "appears twice"),
        ("sections intro 0\n", "must be 1-999 bars"),
        ("track a\nmix a -3dB\n", "isn't routed to the mixer"),
        ("track a -> mixer 1\nmix a +9dB\n", "outside the fader"),
        ("track a -> mixer 1\nmix a pan 200\n", "pan is -100"),
        ("mix ghost mute\n", "no track named `ghost`"),
    ],
)
def test_check_errors(src: str, message: str) -> None:
    found = errors(src)
    assert any(message in m for m in found), found


def test_check_suggests_track_names() -> None:
    result = check_text("track chords\nchrods prog i\n")
    assert result.errors[0].hint == "Did you mean `chords`?"


def test_check_reports_every_problem_at_once() -> None:
    assert len(errors("tempo 9\nswing 99%\ntrack a color nope\n")) == 3


def test_role_colour_from_name() -> None:
    song = check_text("track kick\ntrack subbass\ntrack other\n").song
    assert [t.color_name for t in song.tracks] == ["tangerine", "berry", None]


def test_pan_forms() -> None:
    song = check_text(
        "track a -> mixer 1\nmix a pan left, a pan 25, a pan narrow, a pan center, a mute, a solo\n"
    ).song
    assert [(m.kind, m.value) for m in song.mix] == [
        ("pan", -1.0), ("pan", 0.25), ("width", -0.5), ("pan", 0.0), ("mute", True), ("solo", True),
    ]  # fmt: skip


def test_pitch_numbers() -> None:
    assert pitch_number("C5") == 60
    assert pitch_number("C#5") == 61
    assert pitch_number("Bb4") == 58
    with pytest.raises(ValueError):
        pitch_number("H2")


def test_check_against_api() -> None:
    src = "track a -> mixer 1\nmix a mono\n"
    assert check_text(src, api=33).ok
    old = check_text(src, api=7)
    assert any("needs FL scripting API 12" in e.message for e in old.errors)


def test_check_direct() -> None:
    script = parse("tempo 120\n")
    assert check(script, "tempo 120\n").song.tempo == 120


# ── fmt ───────────────────────────────────────────────────────────────────


def test_fmt_is_idempotent_and_keeps_meaning() -> None:
    src = EXAMPLE.read_text(encoding="utf-8")
    once = fmt(src)
    assert fmt(once) == once

    def strip(s: str) -> list[str]:
        return [type(x).__name__ for x in parse(s).statements]

    assert strip(once) == strip(src)


def test_fmt_layout_and_comments() -> None:
    src = (
        "// my beat\nTEMPO 90  // slow\nkey d minor\ntrack Drums -> MIXER 1..2\n"
        'track keys color #6B8CFF\nDrums use "x" Bars 4\nkeys prog i iv\n'
        "SECTIONS a 4|b 8\nMIX Drums -3.5dB pan wide\n// the end\n"
    )
    assert fmt(src) == (
        "// my beat\n"
        "tempo 90  // slow\n"
        "key D minor\n"
        "\n"
        "track Drums                 -> mixer 1..2\n"
        "track keys   color #6B8CFF\n"
        "\n"
        'Drums  use "x"  bars 4\n'
        "keys   prog i iv\n"
        "\n"
        "sections a 4 | b 8\n"
        "mix    Drums -3.5dB pan wide\n"
        "// the end\n"
    )


def test_fmt_gain_signs_and_numbers() -> None:
    assert "mix  a +1.5dB, a 0dB" in fmt("track a -> mixer 1\nmix a +1.5dB, a 0dB\n")
    assert fmt("tempo 142.50\n") == "tempo 142.5\n"


# ── bind ──────────────────────────────────────────────────────────────────


def compile_example(s: Snapshot) -> list[tuple[str, dict[str, object]]]:
    c = compile_text(EXAMPLE.read_text(encoding="utf-8"), s)
    assert c.ok and c.plan is not None, [e.message for e in c.errors]
    return [(st.op, st.args) for st in c.plan.steps]


def test_bind_claims_in_rack_order_and_keeps_kit_names() -> None:
    s = snap("Kick", "Clap", "Hat", "Snare", "OH", "Perc", "Sampler", "Sampler #2", "3x Osc")
    steps = compile_example(s)
    renames = [a for op, a in steps if op == "channels.set_name"]
    assert renames == [
        {"index": 6, "name": "808"},
        {"index": 7, "name": "chords"},
        {"index": 8, "name": "lead"},
    ]
    mixer_names = {a["index"]: a["name"] for op, a in steps if op == "mixer.set_name"}
    assert mixer_names[1] == "Kick" and mixer_names[6] == "Perc" and mixer_names[7] == "808"


def test_bind_reuses_a_channel_with_the_tracks_name() -> None:
    s = snap("Kick", "Clap", "Hat", "Snare", "OH", "Perc", "lead", "x", "y", "z")
    steps = compile_example(s)
    lead_route = next(a for op, a in steps if op == "channels.route_to_mixer" and a["mixer"] == 9)
    assert lead_route["index"] == 6
    assert {"index": 6, "name": "lead"} in [a for op, a in steps if op == "channels.set_name"]


def test_bind_names_generic_kit_channels_after_the_track() -> None:
    c = compile_text("track drums -> mixer 1..2\n", snap("Sampler", "Sampler #2"))
    assert c.plan is not None
    names = [s.args["name"] for s in c.plan.steps if s.op == "mixer.set_name"]
    assert names == ["drums 1", "drums 2"]


def test_bind_too_few_channels() -> None:
    c = compile_text(EXAMPLE.read_text(encoding="utf-8"), snap("Kick", "Clap", "Hat", "Snare"))
    assert not c.ok
    assert "not enough channels" in c.errors[0].message
    assert c.errors[0].hint and "Add 5 more" in c.errors[0].hint


def test_bind_rejects_missing_inserts() -> None:
    with pytest.raises(BindError):
        bind(check_text("track a -> mixer 100\n").song, snap("x", mixer=50))


def test_bind_markers_and_order() -> None:
    steps = compile_example(snap(*[f"Sampler #{i}" for i in range(10)], ppq=96))
    markers = [a for op, a in steps if op == "arrangement.add_marker"]
    assert markers == [
        {"ticks": 0, "name": "intro"},
        {"ticks": 8 * 384, "name": "verse"},
        {"ticks": 24 * 384, "name": "hook"},
        {"ticks": 32 * 384, "name": "verse 2"},
        {"ticks": 48 * 384, "name": "hook 2"},
        {"ticks": 56 * 384, "name": "outro"},
    ]
    ops = [op for op, _ in steps]
    assert ops[0] == "transport.set_tempo" and ops[-1] == "ui.set_hint"
    first = {op: ops.index(op) for op in dict.fromkeys(ops)}
    assert first["channels.set_name"] < first["channels.set_color"] < first["mixer.set_name"]


def test_bind_mix_on_unrouted_track_mutes_channels() -> None:
    c = compile_text("track fx\nmix fx mute\n", snap("a"))
    assert c.plan is not None
    assert [(s.op, s.args) for s in c.plan.steps if s.op == "channels.mute"] == [
        ("channels.mute", {"index": 0, "on": True})
    ]


def test_plan_metadata_and_pending() -> None:
    c = compile_text(EXAMPLE.read_text(encoding="utf-8"), snap(*"abcdefghij"))
    plan = c.plan
    assert plan is not None
    assert plan.meta == {
        "session": "Night Drive",
        "tempo": 140.0,
        "key": "F# minor",
        "swing": 54.0,
        "length_bars": 64,
    }
    assert [p.track for p in plan.pending] == ["drums", "chords", "808", "lead"]
    assert plan.markers[3] == (32 * 384, "verse 2")
    assert len(plan.warnings) == 2


def test_generic_names() -> None:
    for name in ("Sampler", "Sampler #2", "3x Osc", "", "Channel 4", "FPC"):
        assert is_generic(name), name
    for name in ("Kick", "808", "Lead synth"):
        assert not is_generic(name), name
