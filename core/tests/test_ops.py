"""Every v1 op: registry parity, FL calls covered by the capability table, and
a round trip plus its inverse against FakeFL (which runs the real script)."""

from __future__ import annotations

import ast
import copy
from typing import Any

import pytest

from fruitylang.bridge.client import BridgeClient, BridgeError
from fruitylang.bridge.fakefl import FakeFL, fader_db
from fruitylang.fl_files import DEVICE_SCRIPT, hardware_dir
from fruitylang.ops.capabilities import CAPABILITIES, Lane, Status
from fruitylang.ops.executor import changed, inverses, run_steps
from fruitylang.ops.plan import Plan, single
from fruitylang.ops.registry import (
    LIVE_CALLS,
    LIVE_OPS,
    PLUMBING,
    REGISTRY,
    Step,
    UnknownOp,
    lane_a_ops,
    spec,
    step,
)

FL_MODULES = {
    "arrangement",
    "channels",
    "general",
    "mixer",
    "patterns",
    "playlist",
    "plugins",
    "transport",
    "ui",
    "device",
}


def _script_tree() -> ast.Module:
    return ast.parse((hardware_dir() / DEVICE_SCRIPT).read_text(encoding="utf-8"))


def _handlers() -> set[str]:
    names: set[str] = set()
    for node in ast.walk(_script_tree()):
        if isinstance(node, ast.FunctionDef):
            for d in node.decorator_list:
                if isinstance(d, ast.Call) and getattr(d.func, "id", None) == "op":
                    names.add(d.args[0].value)  # type: ignore[attr-defined]
    return names


# ── parity ────────────────────────────────────────────────────────────────


def test_registry_matches_script_handlers() -> None:
    assert _handlers() == set(REGISTRY) | PLUMBING | LIVE_OPS


def test_registry_matches_capability_table() -> None:
    runnable = {
        c.op
        for c in CAPABILITIES
        if c.lane is Lane.A_LIVE
        and c.status is not Status.UNSUPPORTED
        and c.op != "bridge.send_sysex"
    }
    assert runnable == set(REGISTRY) | {"plan.run"}
    assert lane_a_ops() == set(REGISTRY)


def test_every_fl_call_in_the_script_is_in_the_capability_table() -> None:
    """So the API matrix (and its stub check) really covers what the script calls."""
    listed = {c.func for cap in CAPABILITIES for c in (*cap.calls, *cap.upgrade)}
    used = {
        f"{n.value.id}.{n.attr}"
        for n in ast.walk(_script_tree())
        if isinstance(n, ast.Attribute)
        and isinstance(n.value, ast.Name)
        and n.value.id in FL_MODULES
        and n.attr[:1].islower()
    }
    missing = (
        used
        - listed
        - LIVE_CALLS
        - {"device.midiOutSysex"}
        - {"mixer.trackCount", "channels.channelCount"}
    )
    assert not missing, sorted(missing)


def test_every_spec_describes_itself() -> None:
    samples: dict[str, Any] = {
        "index": 1, "name": "x", "color": 0xFF0000, "pan": 0.5, "sep": -1.0, "on": True,
        "db": -3.0, "value": 0.5, "src": 1, "dst": 2, "slot": 0, "param": 0, "mixer": 3,
        "note": 60, "bpm": 120, "bar": 3, "mode": "song", "ticks": 384, "text": "hi",
        "window": "mixer", "steps": 1, "expect_count": 1, "bits": [1, 0],
    }  # fmt: skip
    for s in REGISTRY.values():
        fields = s.args.model_fields
        args = {k: samples[k] for k in fields if k in samples}
        model = s.args.model_validate(args)
        text = s.describe(model.model_dump(exclude_none=True))
        assert text and isinstance(text, str), s.name
        assert s.label


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        step("mixer.set_pan", index=3, pan=2)
    with pytest.raises(ValueError):
        step("mixer.set_name", index=3, name="x", extra=1)
    with pytest.raises(ValueError):
        step("channels.step_grid", index=0, bits=[2])
    with pytest.raises(UnknownOp):
        spec("mixer.explode")


def test_plan_summary_and_singulars() -> None:
    plan = Plan(
        name="t",
        steps=[step("channels.set_name", index=0, name="a"), step("ui.set_hint", text="x")],
    )
    assert plan.summary() == ["Rename 1 channel"]
    assert single("transport.set_tempo", {"bpm": 120}).name == "Set tempo to 120 BPM"
    assert single("ui.set_hint", {"text": "x"}).summary() == ["Hint"]


# ── round trips: every write op, applied then inverted ────────────────────

WRITES: list[tuple[str, dict[str, Any]]] = [
    ("transport.play", {}),
    ("transport.record", {"on": True}),
    ("transport.set_tempo", {"bpm": 97.5}),
    ("transport.set_position", {"bar": 5, "beat": 3}),
    ("transport.set_loop_mode", {"mode": "song"}),
    ("mixer.set_volume", {"index": 2, "db": -6.0}),
    ("mixer.set_volume", {"index": 2, "value": 0.3}),
    ("mixer.set_pan", {"index": 2, "pan": -0.4}),
    ("mixer.mute", {"index": 2, "on": True}),
    ("mixer.solo", {"index": 2, "on": True}),
    ("mixer.set_name", {"index": 2, "name": "Bus"}),
    ("mixer.set_color", {"index": 2, "color": 0x123456}),
    ("mixer.route", {"src": 2, "dst": 5}),
    ("mixer.route", {"src": 2, "dst": 0, "on": False}),
    ("mixer.arm", {"index": 2, "on": True}),
    ("mixer.set_stereo_sep", {"index": 2, "sep": -1.0}),
    ("mixer.plugin_param", {"index": 2, "slot": 0, "param": 1, "value": 0.9}),
    ("channels.set_name", {"index": 1, "name": "Snap"}),
    ("channels.set_color", {"index": 1, "color": 0xABCDEF}),
    ("channels.set_volume", {"index": 1, "value": 0.5}),
    ("channels.set_pan", {"index": 1, "pan": 0.25}),
    ("channels.route_to_mixer", {"index": 1, "mixer": 4}),
    ("channels.select", {"index": 2}),
    ("channels.mute", {"index": 1, "on": True}),
    ("channels.solo", {"index": 1, "on": True}),
    ("channels.step_grid", {"index": 0, "bits": [1, 0, 0, 0, 1, 0, 0, 0], "velocity": [100, None]}),
    ("patterns.select", {"index": 2}),
    ("patterns.set_name", {"index": 1, "name": "Intro"}),
    ("patterns.set_color", {"index": 1, "color": 0x00FF00}),
    ("playlist.set_name", {"index": 3, "name": "Chords"}),
    ("playlist.set_color", {"index": 3, "color": 0x0000FF}),
    ("playlist.mute", {"index": 3, "on": True}),
    ("playlist.solo", {"index": 3, "on": True}),
]


def _state(fl: FakeFL) -> dict[str, Any]:
    p = fl.project
    return copy.deepcopy(
        {
            "tempo": round(p.tempo, 3),
            "playing": p.playing,
            "recording": p.recording,
            "ticks": p.ticks,
            "loop": p.loop_mode,
            "pattern": p.pattern,
            "selected": p.selected_channel,
            "channels": [vars(c) for c in p.channels],
            "mixer": [vars(m) for m in p.mixer[:8]],
            "patterns": [vars(x) for x in p.patterns],
            "playlist": [vars(x) for x in p.playlist[:5]],
        }
    )


@pytest.fixture
def rich_fl(fake: FakeFL) -> FakeFL:
    from fruitylang.bridge.fakefl import Pattern

    fake.project.patterns.append(Pattern("Pattern 2"))
    fake.project.mixer[2].plugins[0] = [["Cutoff", 0.5], ["Res", 0.1]]
    return fake


@pytest.mark.parametrize(
    ("op", "args"), WRITES, ids=[f"{o}-{i}" for i, (o, _) in enumerate(WRITES)]
)
def test_write_then_inverse_restores(rich_fl: FakeFL, op: str, args: dict[str, Any]) -> None:
    from fruitylang.bridge.client import FakeTransport

    c = BridgeClient(FakeTransport(rich_fl), timeout=1)
    c.connect()
    try:
        before = _state(rich_fl)
        st = spec(op).validate(args)
        ex = run_steps(c, [st], undo_name=None)
        first: dict[str, Any] = ex.results[0] or {}
        before_keys = set(first.get("before", {}))
        if before_keys & set(st.args):
            assert changed(st, ex.results[0])
        assert _state(rich_fl) != before, f"{op} changed nothing"
        undo, _notes = inverses([st], ex.results)
        assert undo, f"{op} has no inverse"
        run_steps(c, undo, undo_name=None)
        assert _state(rich_fl) == before
        # Running the inverse again changes nothing (absolute ops, D13).
        again = run_steps(c, undo, undo_name=None)
        assert not any(changed(s, r) for s, r in zip(undo, again.results, strict=True))
        assert _state(rich_fl) == before
    finally:
        c.close()


# ── specific behaviour ────────────────────────────────────────────────────


def test_volume_in_db_by_bisection(client: BridgeClient, fake: FakeFL) -> None:
    for target in (-3.0, -12.0, 0.0, 5.0):
        result = client.call("mixer.set_volume", {"index": 1, "db": target})
        assert abs(result["db"] - target) < 0.05
        assert abs(fader_db(fake.project.mixer[1].volume) - target) < 0.05
    silent = client.call("mixer.set_volume", {"index": 1, "value": 0.0})
    assert silent["db"] == -200.0  # -inf is clamped so it survives JSON


def test_writes_skip_when_value_matches(client: BridgeClient, fake: FakeFL) -> None:
    client.call("channels.set_name", {"index": 0, "name": "Kick"})
    assert fake.project.channels[0].name == "Kick"
    res = client.call("mixer.mute", {"index": 1, "on": False})
    assert res == {"before": {"on": False}}


def test_reads(client: BridgeClient, fake: FakeFL) -> None:
    chans = client.call("channels.list")
    assert [c["name"] for c in chans] == ["Kick", "Clap", "Hat", "Snare"]
    assert client.call("patterns.list")[0]["name"] == "Pattern 1"
    grid = client.call("channels.step_grid", {"index": 0, "length": 4})
    assert grid == {"bits": [0, 0, 0, 0]}
    assert client.call("general.get_api_version")["api"] == 33
    assert client.call("general.get_project_title") == {
        "title": "Untitled",
        "raw": "Untitled - FL Studio 21",
    }
    assert client.call("general.safe_to_edit") == {"safe": True}
    snap = client.call("project.snapshot", {"mixer": 4, "playlist": 2})
    assert len(snap["mixer"]) == 4 and len(snap["playlist"]) == 2 and len(snap["channels"]) == 4


def test_project_title_unsaved() -> None:
    fl = FakeFL(title="FL Studio 21")
    from fruitylang.bridge.client import FakeTransport

    c = BridgeClient(FakeTransport(fl), timeout=1)
    c.connect()
    try:
        assert c.call("general.get_project_title")["title"] == ""
    finally:
        c.close()
        fl.stop()


def test_ui_ops(client: BridgeClient, fake: FakeFL) -> None:
    client.call("ui.show_window", {"window": "piano_roll"})
    assert fake.project.window == 3
    client.call("ui.focus", {"window": "mixer"})
    assert fake.project.window == 0
    with pytest.raises(BridgeError):
        client.call("ui.show_window", {"window": "nope"})
    client.call("channels.trigger_note", {"index": 1, "note": 60})
    assert fake.project.channels[1].notes == [(60, 100)]
    client.call("playlist.select", {"index": 4})
    assert fake.project.selected_playlist == 4


def test_markers_add_and_jump(client: BridgeClient, fake: FakeFL) -> None:
    for ticks, name in ((0, "intro"), (3072, "verse"), (9216, "hook")):
        client.call("arrangement.add_marker", {"ticks": ticks, "name": name})
    assert client.call("arrangement.jump_to_marker", {"name": "Hook"}) == {"ticks": 9216}
    assert client.call("arrangement.jump_to_marker", {"ticks": 3072}) == {"ticks": 3072}
    with pytest.raises(BridgeError, match="no marker named"):
        client.call("arrangement.jump_to_marker", {"name": "bridge"})


def test_patterns(client: BridgeClient, fake: FakeFL) -> None:
    with pytest.raises(BridgeError):
        client.call("patterns.select", {"index": 5})  # would create patterns in FL
    client.call("channels.step_grid", {"index": 0, "bits": [1]})
    res = client.call("patterns.find_or_create_empty")
    assert res["index"] == 2 and len(fake.project.patterns) == 2


def test_plugin_param_read_and_missing(client: BridgeClient, fake: FakeFL) -> None:
    fake.project.mixer[3].plugins[1] = [["Mix", 0.25]]
    assert client.call("mixer.plugin_param", {"index": 3, "slot": 1, "param": 0}) == {
        "name": "Mix",
        "value": 0.25,
    }
    with pytest.raises(BridgeError, match="no plugin"):
        client.call("mixer.plugin_param", {"index": 3, "slot": 4, "param": 0})


def test_route_to_itself_rejected(client: BridgeClient) -> None:
    with pytest.raises(BridgeError, match="itself"):
        client.call("mixer.route", {"src": 3, "dst": 3})


def test_undo_op_guard(client: BridgeClient, fake: FakeFL) -> None:
    client.call("general.save_undo", {"name": "x"})
    client.call("mixer.set_name", {"index": 1, "name": "A"})
    count = len(fake.undo_history)
    fake.user_edit()
    with pytest.raises(BridgeError) as info:
        client.call("general.undo", {"steps": 1, "expect_count": count})
    assert info.value.code == "undo_moved"
    assert fake.project.mixer[1].name == "A"


def test_plan_run_stops_at_first_failure(client: BridgeClient, fake: FakeFL) -> None:
    reply = client.call(
        "plan.run",
        {
            "steps": [
                {"op": "mixer.set_name", "args": {"index": 1, "name": "A"}},
                {"op": "mixer.set_pan", "args": {"index": 1, "pan": 9}},
                {"op": "mixer.set_name", "args": {"index": 2, "name": "B"}},
            ],
            "undo_name": "FruityLang: t",
        },
    )
    assert len(reply["results"]) == 1
    assert reply["failed"]["index"] == 1 and reply["failed"]["code"] == "bad_args"
    assert fake.project.mixer[2].name == "Insert 2"
    assert reply["undo"]["after"]["count"] == reply["undo"]["before"]["count"] + 1


@pytest.mark.parametrize(
    "steps",
    [
        [{"op": "hello", "args": {}}],
        [{"op": "plan.run", "args": {"steps": []}}],
        [{"op": "nope"}],
        ["junk"],
        [{"op": "ui.set_hint", "args": []}],
    ],
)
def test_plan_run_rejects_bad_steps(client: BridgeClient, steps: list[Any]) -> None:
    reply = client.call("plan.run", {"steps": steps})
    assert reply["failed"]["index"] == 0


def test_plan_run_reports_fl_exceptions(client: BridgeClient, fake: FakeFL) -> None:
    fake.project.patterns.clear()  # makes FL's own calls raise
    reply = client.call("plan.run", {"steps": [{"op": "patterns.list", "args": {}}]})
    assert reply["results"] == [[]]
    reply = client.call(
        "plan.run", {"steps": [{"op": "patterns.set_name", "args": {"index": 1, "name": "x"}}]}
    )
    assert reply["failed"]["code"] == "bad_args"


def test_plan_run_size_limit(client: BridgeClient) -> None:
    with pytest.raises(BridgeError, match="up to 128"):
        client.call("plan.run", {"steps": [{"op": "ui.set_hint", "args": {"text": "x"}}] * 129})


def test_non_reversible_ops_leave_notes() -> None:
    steps = [
        step("arrangement.add_marker", ticks=0, name="a"),
        step("patterns.find_or_create_empty"),
    ]
    results: list[Any] = [{"ticks": 0}, {"before": {"index": 1}, "index": 2}]
    undo, notes = inverses(steps, results)
    assert [s.op for s in undo] == ["patterns.select"]
    assert any("markers" in n for n in notes) and any("pattern" in n for n in notes)


def test_inverse_of_reads_is_nothing() -> None:
    reads = [
        Step(op="channels.step_grid", args={"index": 0}),
        Step(op="mixer.plugin_param", args={"index": 1, "slot": 0, "param": 0}),
    ]
    undo, _ = inverses(reads, [{"bits": [0]}, {"name": "x", "value": 0.1}])
    assert undo == []
