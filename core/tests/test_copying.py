"""Copying notes between channels (web/copying.js): what the page does, run in node."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from fruitylang.studio import model

JS = Path(model.__file__).parent / "web/copying.js"


def run(text: str) -> Any:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    # the page's own pieces run after the module line; here only the plain functions are wanted
    code = JS.read_text(encoding="utf-8").split("const nbName")[0]
    out = subprocess.run([node, "-e", f"{code}\nconsole.log(JSON.stringify({text}))"],
                         capture_output=True, text=True, timeout=30, encoding="utf-8",
                         check=True)  # fmt: skip
    return json.loads(out.stdout)


def test_steps_stay_steps() -> None:
    p = {"rows": {"0": [100, 0, 0, 0, 90] + [0] * 11}, "notes": {}, "roll": {}}
    got = run(
        f"(() => {{ const p = {json.dumps(p)}, c = nbRead(p, '0'); "
        "nbWrite(p, '3', c.notes, c.steps, 16); return p; })()"
    )
    assert got["rows"]["3"] == p["rows"]["0"]  # type: ignore[index]
    assert got["notes"] == {} and got["roll"] == {}
    model.Pattern(id="x", **got)


def test_piano_notes_replace_steps_and_nothing_leaves_the_pattern() -> None:
    p = {"rows": {"3": [80] * 16}, "notes": {"3": [41] * 16}, "roll": {}}
    got = run(
        f"(() => {{ const p = {json.dumps(p)}; "
        "nbWrite(p, '3', [[14.5, 4, 67, 90], [0, 2, 60, 100], [20, 1, 60, 100]], false, 16); "
        "return p; })()"
    )
    assert got["rows"] == {} and got["notes"] == {}
    assert got["roll"]["3"] == [[0, 2, 60, 100], [14.5, 1.5, 67, 90]]
    model.Pattern(id="x", **got)


def test_pasting_twice_adds_nothing_and_patterns_grow_by_doubling() -> None:
    assert run("nbOver([[0, 1, 60, 100]], [[0, 1, 60, 50], [4, 1, 60, 50]])") == [
        [0, 1, 60, 100],
        [4, 1, 60, 50],
    ]
    assert run("[nbBars(1, 16), nbBars(1, 40), nbBars(2, 33), nbBars(64, 2000)]") == [1, 4, 4, 64]
