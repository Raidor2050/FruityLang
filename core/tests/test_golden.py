"""M2 acceptance: examples/trap-starter.fruity compiles to a plan, and running it
against FakeFL produces the expected project state (golden files).

To accept an intended change, regenerate the files and review the diff:

    FRUITY_UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fruitylang.bridge.client import BridgeClient, FakeTransport
from fruitylang.bridge.fakefl import FakeFL, demo_project
from fruitylang.dsl.bind import Snapshot
from fruitylang.dsl.compiler import compile_text
from fruitylang.ops.executor import execute

ROOT = Path(__file__).parents[2]
EXAMPLE = ROOT / "examples" / "trap-starter.fruity"
GOLDEN = Path(__file__).parent / "golden"


def _project_state(fl: FakeFL) -> dict[str, Any]:
    p = fl.project
    return {
        "tempo": p.tempo,
        "hint": p.hint,
        "undo_points": fl.undo_points,
        "channels": [
            {"name": c.name, "color": f"#{c.color:06X}", "mixer": c.mixer} for c in p.channels
        ],
        "mixer": [
            {
                "index": i,
                "name": m.name,
                "color": f"#{m.color:06X}",
                "volume": round(m.volume, 4),
                "pan": m.pan,
                "stereo_sep": m.sep,
            }
            for i, m in enumerate(p.mixer[:11])
        ],
        "playlist": [{"name": t.name, "color": f"#{t.color:06X}"} for t in p.playlist[:5]],
        "markers": [{"ticks": t, "name": n} for t, n in p.markers],
    }


def _check(name: str, actual: Any) -> None:
    path = GOLDEN / name
    text = json.dumps(actual, indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("FRUITY_UPDATE_GOLDEN"):
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    expected = path.read_text(encoding="utf-8")
    assert text == expected, f"{name} changed; if intended, regenerate with FRUITY_UPDATE_GOLDEN=1"


def test_trap_starter_golden() -> None:
    fl = FakeFL(project=demo_project())
    client = BridgeClient(FakeTransport(fl), timeout=2)
    client.connect()
    try:
        snap = Snapshot.model_validate(client.call("project.snapshot", {"mixer": 32}))
        compiled = compile_text(EXAMPLE.read_text(encoding="utf-8"), snap, "trap-starter.fruity")
        assert compiled.ok and compiled.plan is not None
        plan = compiled.plan
        _check(
            "trap-starter.plan.json",
            {
                "name": plan.name,
                "summary": plan.summary(),
                "meta": plan.meta,
                "steps": [s.wire() for s in plan.steps],
                "pending": [p.model_dump() for p in plan.pending],
                "bindings": [b.model_dump() for b in plan.bindings],
            },
        )
        execute(client, plan)
        _check("trap-starter.state.json", _project_state(fl))
    finally:
        client.close()
        fl.stop()
