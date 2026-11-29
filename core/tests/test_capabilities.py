"""Check the capability table against the installed fl-studio-api-stubs.

This is the M0 ground-truth gate. If FruityLang names an FL function that
the stubs don't define, or tags it with the wrong API version, this fails.
"""

from __future__ import annotations

import ast
import importlib
import importlib.metadata
import importlib.util
import re
from functools import cache
from pathlib import Path

import pytest

from fruitylang.ops.capabilities import (
    BY_OP,
    CALLBACKS,
    CAPABILITIES,
    PIANO_ROLL_FUNCS,
    STUBS_VERSION,
    Lane,
    OpCapability,
    Status,
    to_markdown,
)

REPO = Path(__file__).resolve().parents[2]
SINCE = re.compile(r"since API [Vv]ersion\s*(\d+)")

# Every op listed in PROMPT.md §4 "Ops v1" must have a row.
V1_OPS = {
    "transport": [
        "play",
        "stop",
        "record",
        "set_position",
        "set_loop_mode",
        "set_tempo",
        "get_state",
    ],
    "mixer": [
        "set_volume",
        "set_pan",
        "mute",
        "solo",
        "set_name",
        "set_color",
        "route",
        "arm",
        "set_stereo_sep",
        "plugin_param",
    ],
    "channels": [
        "list",
        "set_name",
        "set_color",
        "set_volume",
        "set_pan",
        "route_to_mixer",
        "select",
        "mute",
        "solo",
        "step_grid",
        "trigger_note",
    ],
    "patterns": ["list", "select", "set_name", "set_color", "set_length", "find_or_create_empty"],
    "playlist": ["set_name", "set_color", "mute", "solo", "select", "clips"],
    "arrangement": ["add_marker", "jump_to_marker"],
    "ui": ["show_window", "focus", "set_hint"],
    "general": ["save_undo", "get_api_version", "get_project_title"],
}


def _package_dir(name: str) -> Path:
    spec = importlib.util.find_spec(name)
    assert spec is not None and spec.submodule_search_locations, f"stub package {name!r} missing"
    return Path(next(iter(spec.submodule_search_locations)))


@cache
def stub_functions(module: str) -> dict[str, int | None]:
    """Map every top-level function in a stub package to its `since` version."""
    found: dict[str, int | None] = {}
    for path in _package_dir(module).glob("*.py"):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.FunctionDef):
                m = SINCE.search(ast.get_docstring(node) or "")
                found[node.name] = int(m.group(1)) if m else None
    return found


@cache
def stub_callbacks() -> dict[str, int | None]:
    path = _package_dir("build_lib") / "midi_controller_scripting" / "callbacks" / "__init__.py"
    found: dict[str, int | None] = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.FunctionDef):
            m = SINCE.search(ast.get_docstring(node) or "")
            found[node.name] = int(m.group(1)) if m else None
    return found


def test_stubs_version_pinned() -> None:
    assert importlib.metadata.version("fl-studio-api-stubs") == STUBS_VERSION


def test_every_v1_op_has_a_row() -> None:
    expected = {f"{group}.{op}" for group, ops in V1_OPS.items() for op in ops}
    assert expected - BY_OP.keys() == set()
    assert len(BY_OP) == len(CAPABILITIES), "duplicate op names"


@pytest.mark.parametrize("cap", CAPABILITIES, ids=lambda c: c.op)
def test_calls_exist_with_matching_version(cap: OpCapability) -> None:
    for call in (*cap.calls, *cap.upgrade):
        module, func = call.func.split(".")
        funcs = stub_functions(module)
        assert func in funcs, f"{call.func} is not in fl-studio-api-stubs {STUBS_VERSION}"
        assert funcs[func] == call.since, (
            f"{call.func}: stubs say since v{funcs[func]}, table says v{call.since}"
        )
        assert call.required >= call.since


@pytest.mark.parametrize("cap", CAPABILITIES, ids=lambda c: c.op)
def test_lane_a_ops_have_function_or_fallback(cap: OpCapability) -> None:
    """M0 acceptance: each Lane-A op has a verified function or a documented fallback."""
    assert cap.how.strip(), "every row explains its strategy"
    if cap.lane is Lane.A_LIVE and cap.status is not Status.UNSUPPORTED:
        assert cap.calls, f"{cap.op} must name the FL functions it uses"
    if cap.status is Status.UNSUPPORTED:
        assert not cap.available(10_000)


def test_callbacks_exist() -> None:
    callbacks = stub_callbacks()
    for name, since in CALLBACKS:
        assert callbacks.get(name) == since, name


def test_piano_roll_api_exists() -> None:
    flpianoroll = importlib.import_module("flpianoroll")
    for dotted in PIANO_ROLL_FUNCS:
        obj: object = flpianoroll
        for part in dotted.split(".")[1:]:
            assert hasattr(obj, part), dotted
            obj = getattr(obj, part)


def test_availability_gating() -> None:
    assert BY_OP["transport.play"].available(1)
    assert not BY_OP["mixer.set_stereo_sep"].available(11)
    assert BY_OP["mixer.set_stereo_sep"].available(12)
    assert BY_OP["transport.set_position"].min_api == 8  # getRecPPQ
    assert not BY_OP["patterns.set_length"].available(99)


def test_core_ops_fit_fl21() -> None:
    """Every op except the optional safe-to-edit check runs at API 12."""
    too_new = [c.op for c in CAPABILITIES if c.min_api > 12 and c.op != "general.safe_to_edit"]
    assert too_new == []


def test_matrix_doc_is_current() -> None:
    doc = REPO / "docs" / "fl-api-matrix.md"
    assert doc.read_text(encoding="utf-8") == to_markdown(), (
        "docs/fl-api-matrix.md is stale: run "
        "`uv run python -m fruitylang.ops.capabilities > ../docs/fl-api-matrix.md`"
    )
