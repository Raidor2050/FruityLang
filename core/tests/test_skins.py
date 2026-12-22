"""Learning a plugin's face (skins.py), from a pretend window."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fruitylang.studio import skins


class Window:
    """Dials (a dot that goes round), a fader, a switch, a row of five buttons and a meter."""

    def __init__(self, dials: int = 6) -> None:
        self.dials = dials
        self.v = {i: 0.5 for i in range(dials)} | {900: 0.2, 901: 0.0, 902: 0.0, 903: 0.4}
        self.runs = 0

    def shot(self) -> Any:
        self.runs += 1
        a = np.full((240, 640, 4), 60, np.uint8)
        for i in range(self.dials):
            x, y = 30 + i % 12 * 50, 30 + i // 12 * 45
            angle = np.pi * (0.75 + 1.5 * self.v[i])
            px, py = int(x + 14 * np.cos(angle)), int(y + 14 * np.sin(angle))
            a[py - 2 : py + 3, px - 2 : px + 3] = 230
        top = 230 - int(60 * self.v[900])
        a[top - 4 : top + 4, 20:40] = 200
        a[200:212, 100:112] = 220 if self.v[901] > 0.5 else 30
        lit = round(self.v[902] * 4)
        a[200:216, 200 + lit * 30 : 216 + lit * 30] = 250
        a[200:220, 600 : 602 + self.runs * 7 % 30] = 255  # a meter: it runs by itself
        return a  # 903 is a knob that shows nowhere

    def turn(self, change: list[tuple[int, float]]) -> None:
        self.v.update(dict(change))


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRUITY_HOME", str(tmp_path))


@pytest.mark.parametrize("dials", [6, 40])  # one at a time, and by number
def test_every_knob_is_found_where_it_is(dials: int) -> None:
    w = Window(dials)
    before = dict(w.v)
    knobs = [(p, f"Knob {p}", v) for p, v in w.v.items()]
    skin = skins.learn("some plugin", "Some plugin", w.shot, w.turn, knobs)
    assert w.v == before  # left as it was
    (page,) = skin["pages"]
    found = {k["p"]: k for k in page["knobs"]}
    assert set(found) == set(before) - {903}
    for i in range(dials):
        x, y, wide, high = found[i]["at"][0]
        cx, cy = 30 + i % 12 * 50, 30 + i // 12 * 45
        assert abs(x + wide / 2 - cx) < 9
        assert abs(y + high / 2 - cy) < 18
        assert found[i]["kind"] == "knob"
    assert found[901]["kind"] == "switch"
    spots = found[902]["spots"]
    assert [round((x - 208) / 30) for x, _y in spots] == [0, 1, 2, 3, 4]
    assert not any(x + wide > 600 for k in page["knobs"] for x, _y, wide, _h in k["at"])


def test_it_is_kept_and_given_back() -> None:
    w = Window()
    knobs = [(p, f"Knob {p}", v) for p, v in w.v.items()]
    made = skins.learn("fruity some", "Fruity Some", w.shot, w.turn, knobs)
    kept = skins.get("fruity some")
    assert kept is not None
    assert kept["pages"][0]["w"] == made["pages"][0]["w"] == 640
    assert skins.known() == ["fruity-some"]
    assert skins.file("fruity some", "page0.png").startswith(b"\x89PNG")
    for bad in ("../secret.txt", "page0.png/..", "skin.json", "looks9.png"):
        with pytest.raises(ValueError, match="picture"):
            skins.file("fruity some", bad)
    assert skins.get("another") is None


def test_pages_behind_tabs(monkeypatch: pytest.MonkeyPatch) -> None:
    """What stands beside the tabs works on every page; what's behind one only on its own."""

    class Tabbed(Window):
        tab = 0

        def shot(self) -> Any:
            a = np.full((240, 640, 4), 60, np.uint8)
            for at, knob in ((30, 0), (150, 1 + self.tab)):  # the same dial on both pages
                angle = np.pi * (0.75 + 1.5 * self.v[knob])
                px, py = int(at + 14 * np.cos(angle)), int(60 + 14 * np.sin(angle))
                a[py - 2 : py + 3, px - 2 : px + 3] = 230
            a[0:12, 200 + 60 * self.tab : 240 + 60 * self.tab] = 250
            return a

        def click(self, x: float, y: float) -> None:
            self.tab = round((x - 220) / 60)

    w = Tabbed(4)
    monkeypatch.setitem(skins.TABS, "tabbed", [(n, 220 + 60 * i, -234) for i, n in enumerate("AB")])
    knobs = [(p, f"Knob {p}", w.v[p]) for p in range(3)]
    skin = skins.learn("tabbed", "Tabbed", w.shot, w.turn, knobs, w.click)
    assert [(g["title"], g["tab"]) for g in skin["pages"]] == [("A", (220, 6)), ("B", (280, 6))]
    assert [sorted(k["p"] for k in g["knobs"]) for g in skin["pages"]] == [[0, 1], [0, 2]]
