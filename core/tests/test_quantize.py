"""Quantize in the piano roll (web/quantize.js)."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from fruitylang.studio import suite

FILE = Path(suite.__file__).with_name("web") / "quantize.js"


def quantize(
    notes: list[list[float]], picked: list[int], grid: str, bars: int = 1, ends: bool = False
) -> Any:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    call = f"m.qtNotes({json.dumps(notes)}, {picked}, {grid}, {bars * 16}, {json.dumps(ends)})"
    text = f"const m = require({json.dumps(str(FILE))}); console.log(JSON.stringify({call}));"
    out = subprocess.run([node, "-e", text], capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)


def test_only_picked_notes_move_and_keep_their_length() -> None:
    notes, put, moved = quantize(
        [[0.2, 1.3, 60, 90], [3.8, 2.1, 64, 80], [5.4, 1, 67, 70]], [0, 1], "1"
    )
    assert notes == [[0, 1.3, 60, 90], [4, 2.1, 64, 80], [5.4, 1, 67, 70]]
    assert put == notes[:2] and moved == 2


def test_ends_and_triplets() -> None:
    assert quantize([[0.2, 1.3, 60, 90]], [0], "2", ends=True)[0] == [[0, 2, 60, 90]]
    assert quantize([[0.9, 0.2, 60, 90]], [0], "1", ends=True)[0] == [[1, 1, 60, 90]]
    notes, _, moved = quantize([[1.2, 1, 60, 90], [2.6, 1, 62, 90]], [0, 1], "4/3")
    assert notes == [[1.333, 1, 60, 90], [2.667, 1, 62, 90]] and moved == 2
    assert quantize(notes, [0, 1], "4/3")[2] == 0  # a second time changes nothing


@pytest.mark.parametrize("grid", ["4", "2", "1", ".5", "4/3", "2/3"])
def test_nothing_leaves_the_pattern(grid: str) -> None:
    notes = quantize([[15.9, 0.5, 60, 90], [14.2, 0.5, 62, 90]], [0, 1], grid)[0]
    assert all(0 <= n[0] < 15.99 for n in notes)


def test_same_key_never_doubles_or_cuts_the_next() -> None:
    notes, put, _ = quantize(
        [[0.1, 1, 60, 70], [0.4, 2, 60, 100], [0.1, 1, 64, 80]], [0, 1, 2], "1"
    )
    assert notes == [[0, 2, 60, 100], [0, 1, 64, 80]] and put[0] == put[1]
    assert quantize([[0, 4.3, 60, 90], [4.4, 2, 60, 90]], [0, 1], "1")[0] == [
        [0, 4, 60, 90],
        [4, 2, 60, 90],
    ]
    assert (
        quantize([[0, 6, 60, 90], [4.4, 1, 60, 90]], [1], "1")[0][0][1] == 6
    )  # it overlapped before too
