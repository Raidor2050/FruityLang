"""Plugin windows with no FL to show: clean errors, never a crash. No real windows are touched."""

# pyright: basic

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from fruitylang.studio.faces import Closed, Faces


def _faces(*, fake: bool, running: bool = False) -> Faces:
    engine = SimpleNamespace(
        fake=fake,
        detect_fl=lambda: [SimpleNamespace(pid=7)] if running else [],
        raw=lambda op, args=None: None,
    )
    return Faces(SimpleNamespace(engine=engine))  # type: ignore[arg-type]


class _User32:
    IsWindow = IsWindowVisible = staticmethod(lambda h: False)

    def __getattr__(self, name: str) -> Any:
        return lambda *a: 0


class _NoWindows:
    """What user32 would say with FL's windows nowhere."""

    u = _User32()

    def all(self, parent: int | None = None) -> list[int]:
        return []


def _calls(f: Faces) -> list[Any]:
    return [
        lambda: f.open(0),
        lambda: f.open(None, 1, 0),
        lambda: f.picture(5),
        lambda: f.mouse(5, "down", 1, 1),
        lambda: f.close(5),
        lambda: f.front(5),
    ]


def test_with_the_simulator_every_call_is_a_clean_error() -> None:
    f = _faces(fake=True)
    for call in _calls(f):
        with pytest.raises(ValueError, match="real FL Studio"):
            call()


def test_with_fl_closed_it_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    f = _faces(fake=False)
    monkeypatch.setattr(Faces, "win", property(lambda self: _NoWindows()))
    for call in (lambda: f.open(0), lambda: f.open(None, 1, 0)):
        with pytest.raises(ValueError, match="isn't open"):
            call()


def test_a_window_that_is_gone_is_closed_not_a_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    f = _faces(fake=False, running=True)
    monkeypatch.setattr(Faces, "win", property(lambda self: _NoWindows()))
    for call in (
        lambda: f.picture(5), lambda: f.mouse(5, "down", 1, 1), lambda: f.close(5),
        lambda: f.front(5),
    ):  # fmt: skip
        with pytest.raises(Closed, match="closed in FL"):
            call()
    assert issubclass(Closed, ValueError)


def test_only_the_rows_that_changed_travel() -> None:
    from fruitylang.studio.faces import Picture, changed_rows

    w, h = 40, 30
    base = bytes(w * h * 4)
    knob = bytearray(base)
    for y in (11, 12, 17):  # a knob turned: three rows of it
        knob[(y * w + 5) * 4] = 255
    a, b = Picture(w, h, base, "a"), Picture(w, h, bytes(knob), "b")
    assert changed_rows(a, b) == (11, 18)
    assert changed_rows(a, a) == (0, 0)
    assert changed_rows(None, b) == (0, h)
    assert changed_rows(Picture(w, h - 1, base[: w * (h - 1) * 4], "c"), b) == (0, h)  # resized
