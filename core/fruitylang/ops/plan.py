"""A Plan: ordered steps for FL, plus what can't run yet, shown before it runs."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from fruitylang.ops.registry import Step, spec


class Pending(BaseModel):
    """Work the plan describes but this milestone can't do yet (shown, not run)."""

    track: str
    what: str
    reason: str


class Binding(BaseModel):
    """Where a DSL track landed in the project."""

    track: str
    channels: list[int]  # 0-based rack indexes
    inserts: list[int]
    playlist: int | None = None
    color: int | None = None


class Plan(BaseModel):
    name: str
    steps: list[Step] = Field(default_factory=list[Step])
    pending: list[Pending] = Field(default_factory=list[Pending])
    bindings: list[Binding] = Field(default_factory=list[Binding])
    meta: dict[str, Any] = Field(default_factory=dict[str, Any])  # session, key, swing, tempo
    markers: list[tuple[int, str]] = Field(default_factory=list[tuple[int, str]])
    warnings: list[str] = Field(default_factory=list[str])

    def summary(self) -> list[str]:
        """Plan-card lines: steps grouped by kind, in first-seen order."""
        counts: dict[str, int] = {}
        writes = [s for s in self.steps if spec(s.op).write] or self.steps
        for s in writes:
            label = spec(s.op).label
            counts[label] = counts.get(label, 0) + 1
        lines: list[str] = []
        for label, n in counts.items():
            if "{n}" in label:
                text = label.format(n=n)
                if n == 1:
                    text = _singular(text)
                lines.append(text)
            else:
                lines.append(label)
        lines += [f"Pending: {p.track}: {p.what} ({p.reason})" for p in self.pending]
        return lines

    @property
    def writes(self) -> int:
        return sum(1 for s in self.steps if spec(s.op).write)

    def describe(self) -> list[str]:
        return [spec(s.op).describe(s.args) for s in self.steps]

    def undo_notes(self) -> list[str]:
        notes: list[str] = []
        for s in self.steps:
            note = spec(s.op).undo_note
            if note and note not in notes:
                notes.append(note)
        return notes


def _singular(text: str) -> str:
    """'Rename 1 channels' -> 'Rename 1 channel' (only the label words we use)."""
    for plural, single in (
        ("channels", "channel"),
        ("inserts", "insert"),
        ("tracks", "track"),
        ("markers", "marker"),
        ("volumes", "volume"),
        ("patterns", "pattern"),
        ("grids", "grid"),
        ("params", "param"),
    ):
        if text.endswith(plural) or f" {plural} " in text:
            return text.replace(plural, single, 1)
    return text


def single(op: str, args: dict[str, Any] | None = None, *, name: str | None = None) -> Plan:
    """A one-step plan for a direct command (`fruity tempo 128`)."""
    step = spec(op).validate(args or {})
    return Plan(name=name or spec(op).describe(step.args), steps=[step])
