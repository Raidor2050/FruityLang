"""Run a Plan in FL as `plan.run` batches, and build the steps that undo it.

* Up to ``BATCH`` steps per request (decision D10). Only the first batch
  saves an FL undo point, so the whole plan is one Ctrl+Z in FL.
* If a step fails, the steps that already ran are compensated right away
  (their inverses, newest first), so FL is never left half-changed.
* Every write returns what it replaced; ``inverses`` turns those into the
  undo steps. Writes skip FL when the value already matches, so running an
  inverse twice is harmless (decision D13).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from fruitylang.ops.plan import Plan
from fruitylang.ops.registry import Step, spec

BATCH = 64


class Caller(Protocol):
    def call(self, op: str, args: dict[str, Any] | None = None) -> Any: ...


@dataclass
class Execution:
    steps: list[Step]
    results: list[Any] = field(default_factory=list[Any])  # one per step that ran
    undo_before: dict[str, int] = field(default_factory=dict[str, int])
    undo_after: dict[str, int] = field(default_factory=dict[str, int])
    ms: int = 0

    @property
    def fl_undo_steps(self) -> int:
        """How many entries this plan added to FL's undo history."""
        return max(int(self.undo_after.get("count", 0)) - int(self.undo_before.get("count", 0)), 0)


class PlanFailed(Exception):
    def __init__(
        self,
        index: int,
        step: Step,
        code: str,
        message: str,
        execution: Execution,
        compensated: bool,
    ) -> None:
        super().__init__(message)
        self.index = index
        self.step = step
        self.code = code
        self.message = message
        self.execution = execution
        self.compensated = compensated


def run_steps(client: Caller, steps: Sequence[Step], *, undo_name: str | None) -> Execution:
    """Send steps in batches. Stops at the first failure (raising ``PlanFailed``)."""
    ex = Execution(list(steps))
    for start in range(0, len(steps), BATCH):
        batch = steps[start : start + BATCH]
        reply = client.call(
            "plan.run",
            {
                "steps": [s.wire() for s in batch],
                "undo_name": undo_name if start == 0 else None,
            },
        )
        body = _obj(reply)
        undo = _obj(body.get("undo"))
        if start == 0:
            ex.undo_before = {k: int(v) for k, v in _obj(undo.get("before")).items()}
        ex.undo_after = {k: int(v) for k, v in _obj(undo.get("after")).items()}
        results: list[Any] = body.get("results") or []
        ex.results += results
        ex.ms += int(body.get("ms") or 0)
        failed = _obj(body.get("failed"))
        if failed:
            index = start + int(failed.get("index", 0))
            raise PlanFailed(
                index,
                steps[index],
                str(failed.get("code", "fl_error")),
                str(failed.get("message", "")),
                ex,
                compensated=False,
            )
    return ex


def execute(client: Caller, plan: Plan) -> Execution:
    """Run a plan; on failure, undo the part that ran and re-raise."""
    try:
        return run_steps(client, plan.steps, undo_name=f"FruityLang: {plan.name}"[:128])
    except PlanFailed as failure:
        undo, _notes = inverses(failure.execution.steps, failure.execution.results)
        compensated = True
        if undo:
            try:
                run_steps(client, undo, undo_name=None)
            except Exception:
                compensated = False
        failure.compensated = compensated
        raise


def inverses(steps: Sequence[Step], results: Sequence[Any]) -> tuple[list[Step], list[str]]:
    """Undo steps for the steps that ran (newest first), and notes on what can't be undone."""
    undo: list[Step] = []
    notes: list[str] = []
    for s, result in reversed(list(zip(steps, results, strict=False))):
        op = spec(s.op)
        if not op.write:
            continue
        before = _obj(result).get("before")
        if op.inverse is None or not isinstance(before, dict):
            if op.undo_note and op.undo_note not in notes:
                notes.append(op.undo_note)
            continue
        inverse = op.inverse(s.args, _obj(before))
        if inverse is not None:
            undo.append(spec(inverse.op).validate(inverse.args))
        if op.undo_note and op.undo_note not in notes:
            notes.append(op.undo_note)
    return undo, notes


def _obj(value: Any) -> dict[str, Any]:
    """A JSON object from FL, or {} for anything else."""
    return value if isinstance(value, dict) else {}  # pyright: ignore[reportUnknownVariableType]


def changed(step: Step, result: Any) -> bool:
    """Did this write actually change FL? (its `before` differs from its target)."""
    before = _obj(_obj(result).get("before"))
    for key, old in before.items():
        new = step.args.get(key)
        if new is None:
            continue
        if isinstance(old, float) or isinstance(new, float):
            if not math.isclose(float(old), float(new), abs_tol=1e-3):
                return True
        elif old != new:
            return True
    return False
