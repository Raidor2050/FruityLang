"""The studio project: patterns (step grids), lanes and clips. Pure data, no FL."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

STEPS_PER_BAR = 16
MAX_BARS = 512


class Pattern(BaseModel):
    id: str
    name: str = "Pattern"
    color: str = "#8cff5a"
    bars: int = Field(1, ge=1, le=8)
    # FL channel index (as text, JSON keys) -> velocity per step (0 = off, 1-127 = on)
    rows: dict[str, list[int]] = Field(default_factory=dict)

    @field_validator("color")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("color must be #rrggbb")
        return v

    def steps(self) -> int:
        return self.bars * STEPS_PER_BAR

    def bar(self, offset: int) -> dict[int, list[int]]:
        """Velocities of one bar of this pattern, per channel."""
        lo = (offset % self.bars) * STEPS_PER_BAR
        out: dict[int, list[int]] = {}
        for key, row in self.rows.items():
            cells = (row + [0] * self.steps())[lo : lo + STEPS_PER_BAR]
            if any(cells):
                out[int(key)] = [max(0, min(127, int(v))) for v in cells]
        return out


class Lane(BaseModel):
    name: str = "Track"
    mute: bool = False


class Clip(BaseModel):
    id: str
    pattern: str
    lane: int = Field(ge=0)
    start: int = Field(ge=0, lt=MAX_BARS)  # bar
    bars: int = Field(1, ge=1, le=MAX_BARS)


def _lanes(n: int) -> list[Lane]:
    return [Lane(name=f"Track {i + 1}") for i in range(n)]


class Project(BaseModel):
    version: int = 1
    name: str = "Untitled"
    patterns: list[Pattern] = Field(default_factory=list[Pattern])
    lanes: list[Lane] = Field(default_factory=lambda: _lanes(8))
    clips: list[Clip] = Field(default_factory=list[Clip])
    loop: bool = True

    def pattern(self, pid: str) -> Pattern | None:
        return next((p for p in self.patterns if p.id == pid), None)

    def length(self) -> int:
        """Song length in bars (at least 1)."""
        return max([c.start + c.bars for c in self.clips] or [1])

    def channels(self) -> set[int]:
        return {int(k) for p in self.patterns for k in p.rows}

    def song_bar(self, bar: int) -> dict[int, list[int]]:
        """Everything that sounds in one song bar, merged per channel (loudest step wins)."""
        merged: dict[int, list[int]] = {}
        for clip in self.clips:
            if not clip.start <= bar < clip.start + clip.bars:
                continue
            if clip.lane < len(self.lanes) and self.lanes[clip.lane].mute:
                continue
            pat = self.pattern(clip.pattern)
            if pat is None:
                continue
            for ch, cells in pat.bar(bar - clip.start).items():
                row = merged.setdefault(ch, [0] * STEPS_PER_BAR)
                merged[ch] = [max(a, b) for a, b in zip(row, cells, strict=True)]
        return merged


def starter() -> Project:
    """A first project: one 4-on-the-floor pattern placed on the first track."""
    kick = [100 if i % 4 == 0 else 0 for i in range(STEPS_PER_BAR)]
    return Project(
        patterns=[Pattern(id="p1", name="Beat", bars=1, rows={"0": kick})],
        clips=[Clip(id="c1", pattern="p1", lane=0, start=0, bars=4)],
    )


def load(path: Path) -> Project:
    try:
        return Project.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return starter()


def save(project: Project, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(project.model_dump_json(indent=1), encoding="utf-8")
    tmp.replace(path)


def as_json(project: Project) -> dict[str, Any]:
    return project.model_dump()
