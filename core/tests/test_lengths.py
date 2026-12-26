"""A length for each sound in a pattern (web/lengths.js): what the page does, run in node."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from fruitylang.studio import model, racks

JS = Path(model.__file__).parent / "web/lengths.js"


def run(text: str) -> Any:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node isn't here")
    code = JS.read_text(encoding="utf-8").split("const LN_MOST")[0]
    out = subprocess.run([node, "-e", f"{code}\nconsole.log(JSON.stringify({text}))"],
                         capture_output=True, text=True, timeout=30, encoding="utf-8",
                         check=True)  # fmt: skip
    return json.loads(out.stdout)


def test_a_short_sound_repeats_to_the_end_of_its_pattern() -> None:
    first, more = run("lnRepeat([[0, 2, 60, 100], [6, 4, 62, 90], [9, 1, 64, 80]], 8, 20)")
    assert first == [[0, 2, 60, 100], [6, 2, 62, 90]]  # cut at its own end; what is past it goes
    # the last round stops where the pattern does
    assert more == [[8, 2, 60, 100], [14, 2, 62, 90], [16, 2, 60, 100]]


def test_it_knows_when_the_rounds_are_no_longer_alike() -> None:
    notes = "[[0, 1, 60, 100], [4, 1, 60, 100], [8, 1, 60, 100], [12, 1, 60, 100]]"
    assert run(f"lnRound({notes}, 4, 16)") is True
    assert run(f"lnRound({notes}, 8, 16)") is True
    assert run(f"lnRound({notes}, 6, 16)") is False
    assert run(f"lnRound({notes}.slice(1), 4, 16)") is False
    assert run("lnRound([], 4, 16)") is True


def test_a_change_in_any_round_goes_to_the_first() -> None:
    was = "[[0, 1, 60, 100], [2, 1, 62, 100], [4, 1, 60, 100], [6, 1, 62, 100]]"
    fold = f"lnFold({was}, NOW, 4, 8)"
    # a note written in the second round
    now = "[[0, 1, 60, 100], [2, 1, 62, 100], [4, 1, 60, 100], [5, 1, 67, 90], [6, 1, 62, 100]]"
    assert run(fold.replace("NOW", now)) == [[0, 1, 60, 100], [2, 1, 62, 100], [1, 1, 67, 90]]
    # one taken out there
    now = "[[0, 1, 60, 100], [2, 1, 62, 100], [4, 1, 60, 100]]"
    assert run(fold.replace("NOW", now)) == [[0, 1, 60, 100]]
    # one moved in the first round, while the old repeats still stand
    now = "[[1, 1, 60, 100], [2, 1, 62, 100], [4, 1, 60, 100], [6, 1, 62, 100]]"
    assert run(fold.replace("NOW", now)) == [[1, 1, 60, 100], [2, 1, 62, 100]]
    # only the first round written, and everything cleared
    assert run(fold.replace("NOW", "[[0, 1, 60, 100]]")) == [[0, 1, 60, 100]]
    assert run(fold.replace("NOW", "[]")) == []


def test_the_steppers_walk_through_lengths_music_uses() -> None:
    got = run("[[16, 1], [16, -1], [20, 1], [4, -1], [1024, 1]].map(x => lnNext(...x))")
    assert got == [
        32, 12, 32, 4, 1024,
    ]  # fmt: skip


def test_lengths_are_saved_and_follow_their_channels() -> None:
    song = model.starter() if hasattr(model, "starter") else model.Project()
    song.patterns = [model.Pattern(id="p", bars=2, rows={"0": [100] * 32}, lens={"0": 4, "1": 8})]
    song = model.Project.model_validate_json(song.model_dump_json())
    assert song.patterns[0].lens == {"0": 4, "1": 8}
    racks._follow(song, {1: 0})  # pyright: ignore[reportPrivateUsage]
    assert song.patterns[0].lens == {"0": 8}
