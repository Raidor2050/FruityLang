"""FL's warnings about missing plugins and files never hold FruityLang up."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from fruitylang.studio import files as F


def make(
    monkeypatch: pytest.MonkeyPatch, titles: list[str]
) -> tuple[F.Files, list[int], list[Any]]:
    shut: list[int] = []
    said: list[Any] = []

    def emit(_kind: str, data: Any) -> None:
        said.append(data)

    engine = SimpleNamespace(
        fake=False,
        detect_fl=lambda: [SimpleNamespace(pid=7)],
        emit=emit,
    )

    def windows(_pid: int) -> list[tuple[int, str]]:
        return list(enumerate(titles))

    monkeypatch.setattr(F, "_windows", windows)
    monkeypatch.setattr(F, "_close", shut.append)
    return F.Files(SimpleNamespace(engine=engine)), shut, said  # type: ignore[arg-type]


def test_closes_what_only_tells_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    f, shut, said = make(monkeypatch, ["Problems loading the project", "song - FL Studio 21"])
    assert f.skip_boxes() == ["Problems loading the project"]
    assert shut == [0]
    assert "went on without it" in said[0]["text"]


def test_never_answers_a_question_or_closes_a_song(monkeypatch: pytest.MonkeyPatch) -> None:
    f, shut, said = make(
        monkeypatch, ["Confirm", "Missing you - FL Studio 21", "Error 808\ue5a0 (Insert 8)\ue5ff"]
    )
    assert f.skip_boxes() == []
    assert not shut and not said


def test_looks_once_a_second(monkeypatch: pytest.MonkeyPatch) -> None:
    f, shut, _ = make(monkeypatch, ["Missing samples"])
    f.skip_boxes()
    f.skip_boxes()
    assert len(shut) == 1
